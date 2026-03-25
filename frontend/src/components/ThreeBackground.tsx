import React from 'react';

const ThreeBackground: React.FC = () => {
  return (
    <div className="fixed inset-0 top-0 left-0 -z-10 pointer-events-none bg-[#020617] overflow-hidden">
      {/* Minimal Grid Pattern */}
      <div 
        className="absolute inset-0 z-0"
        style={{
          backgroundImage: `
            linear-gradient(to right, #0085CA 1px, transparent 1px),
            linear-gradient(to bottom, #0085CA 1px, transparent 1px)
          `,
          backgroundSize: '100px 100px',
          maskImage: 'radial-gradient(ellipse at 50% 50%, black 10%, transparent 80%)',
          WebkitMaskImage: 'radial-gradient(ellipse at 50% 50%, black 10%, transparent 80%)',
        }}
      />
      
    </div>
  );
};

export default ThreeBackground;